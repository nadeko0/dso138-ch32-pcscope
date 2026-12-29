/* Minimal PC oscilloscope firmware for a DSO138 clone with CH32F103C8. */
#include "stm32f1xx.h"
#define N 2000
static volatile uint16_t buf[N];
static void wait(volatile uint32_t n){ while(n--){} }
static void put(uint8_t c){ while(!(USART1->SR & USART_SR_TXE)){} USART1->DR=c; }
static void say(const char*s){ while(*s) put(*s++); }
static void num(uint32_t v){ char b[11]; int i=0; put(' '); do{ b[i++]='0'+v%10; v/=10; }while(v); while(i) put(b[--i]); }
static void clk72(void){ FLASH->ACR=0x12; RCC->CR|=RCC_CR_HSEON; while(!(RCC->CR&RCC_CR_HSERDY)){}
  RCC->CFGR=RCC_CFGR_PLLSRC|RCC_CFGR_PLLMULL9|RCC_CFGR_PPRE1_DIV2|RCC_CFGR_ADCPRE_DIV6;
  RCC->CR|=RCC_CR_PLLON; while(!(RCC->CR&RCC_CR_PLLRDY)){} RCC->CFGR|=RCC_CFGR_SW_PLL; while((RCC->CFGR&RCC_CFGR_SWS)!=RCC_CFGR_SWS_PLL){} }
static void prep(uint32_t ch, uint32_t smp){ ADC1->CR2=0; ADC1->CR1=0; ADC1->CR2=ADC_CR2_ADON; wait(2000);
  ADC1->CR2|=ADC_CR2_RSTCAL; while(ADC1->CR2&ADC_CR2_RSTCAL){} ADC1->CR2|=ADC_CR2_CAL; while(ADC1->CR2&ADC_CR2_CAL){}
  ADC1->SQR1=0; ADC1->SQR3=ch; ADC1->SMPR2=smp<<(3*ch); (void)ADC1->DR; }
/* front panel switch divider on PA<ch> */
static uint32_t sw(uint32_t ch){ uint32_t to=200000; prep(ch,6); ADC1->CR2=ADC_CR2_ADON|ADC_CR2_EXTTRIG|(7u<<17); wait(200);
  ADC1->CR2|=ADC_CR2_SWSTART; while(!(ADC1->SR&ADC_SR_EOC)&&--to){} return to?ADC1->DR:9999; }
/* sample rate index -> timer period in 72 MHz ticks; 0 = free running */
static const uint32_t PERIOD[10]={0,144,360,720,1440,3600,7200,14400,36000,72000};
static void capture(uint32_t r){
  uint32_t p=PERIOD[r], smp = r==0?0 : r==1?1 : 4;
  DMA1_Channel1->CCR=0; TIM2->CR1=0; prep(0,smp);
  DMA1->IFCR=DMA_IFCR_CGIF1;
  DMA1_Channel1->CPAR=(uint32_t)&ADC1->DR; DMA1_Channel1->CMAR=(uint32_t)buf; DMA1_Channel1->CNDTR=N;
  DMA1_Channel1->CCR=DMA_CCR_PL_1|DMA_CCR_MSIZE_0|DMA_CCR_PSIZE_0|DMA_CCR_MINC|DMA_CCR_EN;
  if(!p){ ADC1->CR2=ADC_CR2_CONT|ADC_CR2_EXTTRIG|(7u<<17)|ADC_CR2_DMA|ADC_CR2_ADON; wait(200); ADC1->CR2|=ADC_CR2_SWSTART; }
  else { ADC1->CR2=ADC_CR2_EXTTRIG|(3u<<17)|ADC_CR2_DMA|ADC_CR2_ADON; wait(200);
    TIM2->PSC=0; TIM2->ARR=p-1; TIM2->CCR2=p/2; TIM2->CCMR1=6u<<12; TIM2->CCER=TIM_CCER_CC2E; TIM2->EGR=1; TIM2->CNT=0; TIM2->CR1=1; }
  uint32_t to=20000000; while(!(DMA1->ISR&DMA_ISR_TCIF1)&&--to){}
  TIM2->CR1=0; ADC1->CR2=0; DMA1_Channel1->CCR=0;
}
static uint32_t dt_ns(uint32_t r){ return r==0 ? 1167 : PERIOD[r]*1000/72; }
int main(void){
  clk72();
  RCC->APB2ENR|=RCC_APB2ENR_AFIOEN|RCC_APB2ENR_IOPAEN|RCC_APB2ENR_IOPBEN|RCC_APB2ENR_ADC1EN|RCC_APB2ENR_USART1EN;
  RCC->APB1ENR|=RCC_APB1ENR_TIM2EN|RCC_APB1ENR_TIM3EN|RCC_APB1ENR_TIM4EN; RCC->AHBENR|=RCC_AHBENR_DMA1EN;
  GPIOA->CRL = (GPIOA->CRL & 0x0FFF0000u) | 0xB0000000u;        /* PA0..3 analog, PA7 test signal */
  GPIOA->CRH = (GPIOA->CRH & ~0xFF0u) | 0x4B0u;                 /* PA9 TX, PA10 RX */
  GPIOB->CRH = (GPIOB->CRH & ~0xFFu) | 0xBBu;                   /* PB8 trigger ref, PB9 charge pump */
  /* 20 kHz: CH4 drives the negative supply pump of the analog front end */
  TIM4->PSC=0; TIM4->ARR=3599; TIM4->CCMR2=(6u<<4)|(1u<<3)|(6u<<12)|(1u<<11);
  TIM4->CCR3=1800; TIM4->CCR4=3600*194/1000; TIM4->CCER=TIM_CCER_CC3E|TIM_CCER_CC4E; TIM4->EGR=1; TIM4->CR1=TIM_CR1_ARPE|TIM_CR1_CEN;
  /* 1 kHz square wave on PA7 */
  TIM3->PSC=71; TIM3->ARR=999; TIM3->CCR2=500; TIM3->CCMR1=6u<<12; TIM3->CCER=TIM_CCER_CC2E; TIM3->EGR=1; TIM3->CR1=1;
  USART1->BRR=156; USART1->CR1=USART_CR1_UE|USART_CR1_TE|USART_CR1_RE;   /* 460800 */
  say("\r\nPCSCOPE 1\r\n");
  for(;;){
    if(USART1->SR&(USART_SR_RXNE|USART_SR_ORE)){
      uint8_t c=USART1->DR;
      if(c>='0'&&c<='9'){
        uint32_t cpl=sw(3), s1=sw(2), s2=sw(1);
        capture(c-'0');
        say("D"); num(dt_ns(c-'0')); num(cpl); num(s1); num(s2); num(N); say("\n");
        uint32_t sum=0; for(int i=0;i<N;i++){ uint16_t v=buf[i]; put(v&255); put(v>>8); sum+=(v&255)+(v>>8); }
        put(sum&255); put((sum>>8)&255);
      }
    }
  }
}
